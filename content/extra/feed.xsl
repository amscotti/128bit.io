<?xml version="1.0" encoding="utf-8"?>
<xsl:stylesheet version="1.0"
  xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
  xmlns:atom="http://www.w3.org/2005/Atom">
  <xsl:output method="html" version="1.0" encoding="UTF-8" indent="yes"/>
  <xsl:template match="/">
    <html lang="en">
      <head>
        <meta charset="utf-8"/>
        <meta name="viewport" content="width=device-width, initial-scale=1.0"/>
        <title><xsl:value-of select="/atom:feed/atom:title"/> :: Atom Feed</title>
        <link rel="stylesheet" href="/feed.css"/>
      </head>
      <body>
        <div class="container">
          <div class="prompt">
            <a>
              <xsl:attribute name="href">
                <xsl:value-of select="/atom:feed/atom:link[@rel='alternate']/@href"/>
              </xsl:attribute>
              [amscotti@128bit.io ~]#
            </a>
            <span> cat index.xml</span>
          </div>

          <section class="notice">
            <h1><xsl:value-of select="/atom:feed/atom:title"/> — Atom Web Feed</h1>
            <p>
              This is an Atom syndication feed. Copy the URL from your browser's address bar and paste it into your RSS/Atom reader (NetNewsWire, Feedbin, Miniflux, Reeder, etc.) to subscribe to new posts.
            </p>
            <xsl:if test="/atom:feed/atom:link[@rel='self']/@href">
              <div class="feed-url">
                <xsl:value-of select="/atom:feed/atom:link[@rel='self']/@href"/>
              </div>
            </xsl:if>
          </section>

          <h2 class="section-heading">
            Recent Posts (<xsl:value-of select="count(/atom:feed/atom:entry)"/>)
          </h2>

          <ul class="entries">
            <xsl:for-each select="/atom:feed/atom:entry">
              <li class="entry">
                <h3 class="entry-title">
                  <a>
                    <xsl:attribute name="href">
                      <xsl:value-of select="atom:link[@rel='alternate']/@href"/>
                    </xsl:attribute>
                    <xsl:value-of select="atom:title"/>
                  </a>
                </h3>
                <div class="entry-meta">
                  <xsl:value-of select="substring(atom:published, 1, 10)"/>
                  <xsl:if test="atom:category">
                    <span class="entry-tags">
                      <xsl:for-each select="atom:category">
                        <xsl:text>[</xsl:text>
                        <xsl:value-of select="@term"/>
                        <xsl:text>] </xsl:text>
                      </xsl:for-each>
                    </span>
                  </xsl:if>
                </div>
                <xsl:if test="atom:summary">
                  <p class="entry-summary">
                    <xsl:choose>
                      <xsl:when test="starts-with(atom:summary, '&lt;p&gt;') and contains(atom:summary, '&lt;/p&gt;')">
                        <xsl:value-of select="substring-before(substring-after(atom:summary, '&lt;p&gt;'), '&lt;/p&gt;')"/>
                      </xsl:when>
                      <xsl:otherwise>
                        <xsl:value-of select="atom:summary"/>
                      </xsl:otherwise>
                    </xsl:choose>
                  </p>
                </xsl:if>
              </li>
            </xsl:for-each>
          </ul>

          <footer>
            <a>
              <xsl:attribute name="href">
                <xsl:value-of select="/atom:feed/atom:link[@rel='alternate']/@href"/>
              </xsl:attribute>
              &lt;= cd ~ (back to <xsl:value-of select="/atom:feed/atom:title"/>)
            </a>
          </footer>
        </div>
      </body>
    </html>
  </xsl:template>
</xsl:stylesheet>
